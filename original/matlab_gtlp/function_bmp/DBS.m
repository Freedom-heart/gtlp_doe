function x0 = DBS(loss_func,x0,DoeParm)
% use Direct Binary Search to perform E2E optimize
% @loss_func:
%   loss function 
% x0:
%   initial value (range: 0-255)
%   Loss Function: f0 = loss_func(x0)

if DoeParm.show_geo
    Figs.FigGeo = figure;
end
if DoeParm.show_loss
    Figs.FigLoss = figure;
end

tic
% start Random Search
loss_check = inf;
f0 = loss_func(x0);
for ii=1:DoeParm.max_runs
    ind = randperm(numel(x0));
    for jj=1:numel(x0)
        x0(ind(jj)) = mod(x0(ind(jj))+1, 255);
        f = loss_func(x0); 
        if f>f0
            % worse, go backwards
            x0(ind(jj)) = mod(x0(ind(jj))-2, 255);
        f = loss_func(x0);
            if f>f0
                % worse, reset
                x0(ind(jj)) = mod(x0(ind(jj))+1, 255);
            else
                f0 = f;
            end
        else
            f0 = f;
        end
    end
    % show progress
    if mod(ii,DoeParm.N_check)==1 && DoeParm.show_process
        disp(['Loop# ' num2str(ii)])
        disp(['Func. value: ' num2str(f0)])
        disp(['Speed: ' num2str(toc/ii*DoeParm.N_check) ' sec for every ' num2str(DoeParm.N_check) ' Loops' ])
        if exist('Figs','var')
            show_progress(DoeParm, x0, ii, f0, Figs)
            drawnow
        end
        if abs(loss_check-f0)<1e-3 && ii>50
            break
        else
            loss_check = f0;
        end
    end
end
if DoeParm.show_geo
    close(Figs.FigGeo);
end
if DoeParm.show_loss
    close(Figs.FigLoss);
end
end