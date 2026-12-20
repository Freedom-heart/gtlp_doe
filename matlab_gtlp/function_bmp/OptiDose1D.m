function [level_opt,z_phys] = OptiDose1D(phi,DoeParm,weight,if_disp)
% x: dose profile
% DoeParm: parameters struct
% dep_max: depth for level=255
% offset: apply offset to initial mean dose
if nargin<4
    if_disp=0;
end
if nargin<3
    % weight for loss func
    % weight(1)*likehood_fun(x)+weight(2)*amp_fun(x)
    weight = [1,4];
end

%% get physical model
[dose2z,dose2phi,phi2z] = get_phys(DoeParm);
z_target = phi2z(phi(:)');

%% loss func
amp_fun = @(x) ((max(dose2phi(x))-min(dose2phi(x)))-(max(phi)-min(phi)))^2;
likehood_fun = @(x) sum((dose2phi(x) - phi).^2);
loss_func= @(x) weight(1)*likehood_fun(x)+weight(2)*amp_fun(x);

%% optimize
% init value
level_opt = AdjustDose1D(phi,DoeParm);
lev_check = level_opt;
if if_disp
    fig = figure('Position',[100 100 400 300]);
end
% start loop
for ii=1:DoeParm.runTimes
    ind = randperm(length(level_opt));
    for jj=1:length(level_opt)
        f0 = loss_func(level_opt);
        level_opt(ind(jj)) = mod(level_opt(ind(jj))+1,255);
        f = loss_func(level_opt);
        if f>f0
            % worse, go backwards
            level_opt(ind(jj)) = mod(level_opt(ind(jj))-2, 255);
            f = loss_func(level_opt);
            if f>f0
                % worse, go backwards
                level_opt(ind(jj)) = mod(level_opt(ind(jj))+1, 255);
            end
        end
    end
%     % show progress
    N_check = 5;
    if mod(ii,N_check)==N_check-5
        if if_disp
            set(groot,'CurrentFigure',fig);
            yyaxis left
            plot(level_opt,'.-','linewidth',1)
            ylabel('Lev.')
            yyaxis right
            z_phys = dose2z(level_opt);
            plot(z_phys,'.-','linewidth',1),hold on
            plot(z_target,'--')
            ylabel('Z')
            hold off
            grid on
            grid minor
            title(['Loop# ',num2str(ii)])
            set(gca, 'linewidth',2, 'fontsize', 13);
            drawnow
        end
        if sum(abs(lev_check-level_opt))<1
            break
        else
            lev_check = level_opt;
        end
    end
end
if if_disp
    close(fig)
end
z_phys = dose2z(level_opt);
end
