function [levels,orders] = Lens1D_E2E(DoeParm,if_disp)
if nargin<2
    if_disp = 0;
end
%% get physical model
[dose2z,dose2phi] = get_phys(DoeParm);
%% Optimization
M = ceil(DoeParm.diameter/DoeParm.pixelSize/2);
% initial value (normalized)
levels = round(255*rand(1,M));
lev_check = levels;
if if_disp
    fig = figure('Position',[0 0 400 300]);
    ax = gca;
end
% start Random Search
for ii=1:DoeParm.runTimes
    ind = randperm(M);
    for jj=1:M
        f0 = loss_func_focus(dose2phi,levels,orders);
        levels(ind(jj)) = mod(levels(ind(jj))+1, 255);
        f = loss_func_DE(dose2phi,levels,orders);
        if f>f0
            % worse, go backwards
            levels(ind(jj)) = mod(levels(ind(jj))-2, 255);
            f = loss_func_DE(dose2phi,levels,orders);
            if f>f0
                % worse, go backwards
                levels(ind(jj)) = mod(levels(ind(jj))+1, 255);
            end
        end
    end
    % show progress
    if mod(ii,DoeParm.N_check)==DoeParm.N_check-1
        I = calc_DE(dose2phi(levels));
        disp(['Loop# ' num2str(ii)])
        disp(['Rel. Eff: ' num2str(100*I(order_ind)/sum(I)),' %'])
        disp(['Total: ' num2str(100*I(order_ind)),' %'])
        if if_disp
            str = {['Loop # ' num2str(ii)];['Orders: ' num2str(orders)];['Eff.: ' num2str(sum(I(order_ind))/sum(I))]};
            plot_DE_theta(levels,dose2phi(levels),orders,DoeParm,'linear',ax,str)
        end
        if sum(abs(lev_check-levels))<1
            break
        else
            lev_check = levels;
        end
    end
end
% convolution with pixel unit
disp(['PitchSize = ' num2str(DoeParm.pixelSize) ' um'])
disp(['CellSize  = ' num2str(DoeParm.pixelSize*M) ' um'])
if if_disp
    close(fig)
end
end

